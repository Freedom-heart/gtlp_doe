function I = Stitch2D(x,DoeParm)
Nx0 = round(DoeParm.xCellSize/DoeParm.pixelSize);
Ny0 = round(DoeParm.yCellSize/DoeParm.pixelSize);
if size(x,2)>Nx0
    x = x(:,1:Nx0);
end
if size(x,1)>Ny0
    x = x(1:Ny0,:);
end
Nx = ceil(Nx0/size(x,2));
Ny = ceil(Ny0/size(x,1));
I = repmat(x,Ny,Nx);
end